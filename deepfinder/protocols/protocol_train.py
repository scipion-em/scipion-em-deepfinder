# -*- coding: utf-8 -*-
# **************************************************************************
# *
# * Authors: Emmanuel Moebel (emmanuel.moebel@inria.fr)
# *
# * Inria - Centre de Rennes Bretagne Atlantique, France
# *
# * This program is free software; you can redistribute it and/or modify
# * it under the terms of the GNU General Public License as published by
# * the Free Software Foundation; either version 2 of the License, or
# * (at your option) any later version.
# *
# * This program is distributed in the hope that it will be useful,
# * but WITHOUT ANY WARRANTY; without even the implied warranty of
# * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# * GNU General Public License for more details.
# *
# * You should have received a copy of the GNU General Public License
# * along with this program; if not, write to the Free Software
# * Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA
# * 02111-1307  USA
# *
# *  All comments concerning this program package may be sent to the
# *  e-mail address 'scipion@cnb.csic.es'
# *
# **************************************************************************
import glob
from enum import Enum
from os.path import abspath
import json
import numpy as np

from deepfinder import Plugin
from pwem.protocols import EMProtocol
from pyworkflow.protocol import params, PointerParam, GPU_LIST, LEVEL_ADVANCED, FloatParam, GT, LT
from pyworkflow.utils import removeBaseExt
from pyworkflow.utils.properties import Message
import deepfinder.convert as cv
from deepfinder.objects import DeepFinderNet
from deepfinder.protocols import ProtDeepFinderBase
from tomo.protocols import ProtTomoBase
from tomo.objects import SetOfTomoMasks

PSIZE_CHOICES = ['40', '44', '48', '52', '56', '60', '64']
ARCHITECTURE_CHOICES = ['unet', 'resunet']
PHASE_PLATE_CHOICES = ['True (VPP engaged)', 'False (no VPP)', 'Switching (random VPP true/false per patch)']
PHASE_PLATE_VALUES = ['true', 'false', 'switching']


class DFTrainOutputs(Enum):
    netWeights = DeepFinderNet


class DeepFinderTrain(EMProtocol, ProtDeepFinderBase, ProtTomoBase):
    """ This protocol launches the training procedure """

    _label = 'train'
    _possibleOutputs = DFTrainOutputs

    def __init__(self, **args):
        EMProtocol.__init__(self, **args)
        self.nClass = None

    # -------------------------- DEFINE param functions ----------------------
    def _defineParams(self, form):
        """ Define the input parameters that will be used.
        Params:
            form: this is the form to be populated with sections and params.
        """
        # You need a params to belong to a section:
        form.addSection(label=Message.LABEL_INPUT)

        form.addParam('tomoMasksTrain', PointerParam,
                      pointerClass='SetOfTomoMasks',
                      label="Training TomoMasks",
                      important=True,
                      help='Training dataset. Please select here your TomoMasks. '
                           'The corresponding tomograms will be loaded automatically.')

        form.addParam('useSpecificValidation', params.BooleanParam,
                      expertLevel=LEVEL_ADVANCED,
                      default='False',
                      label="Use specific set for Validation?",
                      help='Recommended value as false. The default value (False) will atuomatically split '
                      'the set of tomo masks according to the "Validation data fraction". If this parameter '
                      ' is true, the user can provide a certain set of tomoMask for validating the training.')

        form.addParam('tomoMasksValid', PointerParam,
                      expertLevel=LEVEL_ADVANCED,
                      condition='useSpecificValidation',
                      pointerClass='SetOfTomoMasks',
                      label="Validation TomoMasks",
                      allowsNull=True,
                      help='(Only available when "Use specific set for Validation" is True.) This is the validation'
                      ' set of tomo Masks to ensure that the network learns properly.')

        form.addParam('valDataFraction', FloatParam,
                      label='Validation data fraction',
                      condition='not useSpecificValidation ',
                      default=0.3,
                      validators=[GT(0.1), LT(0.5)],
                      help='Fraction of the "Training Tomomasks" that will be used as validation dataset. The admitted '
                           'values are [0.1, 0.5], which means from 10% to 50% of the introduced training tomo masks. '
                           'Only applies if "Validation TomoMasks" is empty.')

        form.addParam('coord', params.PointerParam,
                      label="Coordinates",
                      pointerClass='SetOfCoordinates3D',
                      important=True,
                      help='Select coordinate set.')

        form.addSection(label='Training Parameters')
        form.addParam('psize', params.EnumParam,
                      display=params.EnumParam.DISPLAY_COMBO,
                      default=0,  # 40: 1st element in [40, 44, 48, 52, 56, 60, 64]
                      choices=PSIZE_CHOICES,
                      label='Patch size',
                      help='Size of patches loaded into memory for training.')

        form.addParam('bsize', params.IntParam,
                      default=25,
                      label='Batch size',
                      help='Number of patches used to compute average loss.')

        form.addParam('epochs', params.IntParam,
                      default=100,
                      label='Number of epochs',
                      help='At the end of each epoch, evaluation on validation set is performed (useful to check if '
                           'network overfits).')

        form.addParam('stepsPerE', params.IntParam,
                      default=100,
                      label='Steps per epoch',
                      help='Number of batches trained on per epoch.')

        form.addParam('stepsPerV', params.IntParam,
                      default=10,
                      label='Steps per validation',
                      help='Number of batches used for validation.')

        form.addParam('learningRate', params.FloatParam,
                      default=0.0001,
                      label='Learning rate',
                      help='Learning rate for the Adam optimizer.')

        form.addParam('bootstrap', params.BooleanParam,
                      default=True,
                      label='Bootstrap',
                      help='Can remain checked. Useful when in presence of unbalanced classes.')

        form.addParam('rndShift', params.IntParam,
                      default=13,
                      label='Random shift',
                      help='(in voxels) Applied to positions in object list when sampling patches. Enhances network '
                           'robustness. Make sure that objects are still contained in patches when applying shift.')

        form.addParam('useAdvancedParams', params.BooleanParam,
                      default=False,
                      label='Use advanced parameters?',
                      help='If set to False (default), none of the advanced parameters below (architecture, '
                           'domain randomization, additional augmentations and fine tuning) will be used or '
                           'written to the training parameters file.')

        form.addParam('architecture', params.EnumParam,
                      condition='useAdvancedParams',
                      display=params.EnumParam.DISPLAY_COMBO,
                      default=0,  # 'unet'
                      choices=ARCHITECTURE_CHOICES,
                      label='Architecture',
                      help='Network architecture used for training.')

        form.addParam('flagDomainRandomization', params.BooleanParam,
                      condition='useAdvancedParams',
                      default=False,
                      label='Domain randomization',
                      help='Enable domain randomization data augmentation. This option is only to be used with Template Learning v2.')

        form.addParam('flagAdditionalAugmentations', params.BooleanParam,
                      condition='useAdvancedParams',
                      default=False,
                      label='Additional augmentations',
                      help='Enable additional data augmentations.')

        form.addParam('fineTune', params.BooleanParam,
                      condition='useAdvancedParams',
                      default=False,
                      label='Fine tune',
                      help='If True, the network is initialized with pretrained weights and only the last '
                           'layers are trained, freezing the rest.')

        form.addParam('pathWeightsPretrained', PointerParam,
                      condition='useAdvancedParams and fineTune',
                      pointerClass='DeepFinderNet',
                      allowsNull=True,
                      label='Pretrained weights',
                      help='Select the pretrained network model whose weights will be used as starting point '
                           'for fine tuning.')

        form.addParam('nUnfrozenLayers', params.IntParam,
                      condition='useAdvancedParams and fineTune',
                      default=18,
                      label='Number of unfrozen layers',
                      help='Number of layers (counting from the output) that remain trainable during fine '
                           'tuning; the rest of the network is frozen.')

        form.addSection(label='Domain Randomization',
                       condition='useAdvancedParams and flagDomainRandomization')

        form.addParam('usePhasePlate', params.EnumParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      display=params.EnumParam.DISPLAY_COMBO,
                      default=1,  # 'False (no VPP)'
                      choices=PHASE_PLATE_CHOICES,
                      label='Volta phase plate (VPP) mode',
                      help='Select the VPP mode for domain randomization. "True" engages VPP for '
                           'every simulated patch. "False" disables VPP. "Switching" randomly '
                           'switches between engaged and disabled for each patch.')

        # Ice/water background noise (GRF)
        form.addParam('apply_grf', params.BooleanParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=True,
                      label='Apply GRF noise',
                      help='Whether to add simulated ice/water background noise.')

        form.addParam('grf_a1', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.199,
                      label='GRF amplitude 1',
                      help='Amplitude of the 1st Gaussian component of the ice power spectrum.')

        form.addParam('grf_s1', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.731,
                      label='GRF width 1',
                      help='Width (Å^-1) of the 1st Gaussian component.')

        form.addParam('grf_a2', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.801,
                      label='GRF amplitude 2',
                      help='Amplitude of the 2nd Gaussian component.')

        form.addParam('grf_m', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.3472222222222222,
                      label='GRF center frequency',
                      help='Center frequency (Å^-1) of the 2nd Gaussian component.')

        form.addParam('grf_s2', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.081,
                      label='GRF width 2',
                      help='Width (Å^-1) of the 2nd Gaussian component.')

        form.addParam('grf_density_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.75,
                      label='GRF density min',
                      help='Minimum ice density multiplier (relative to patch std).')

        form.addParam('grf_density_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=1.2,
                      label='GRF density max',
                      help='Maximum ice density multiplier (relative to patch std).')

        # CTF/microscope parameters
        form.addParam('apply_ctf', params.BooleanParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=True,
                      label='Apply CTF',
                      help='Whether to simulate the microscope contrast transfer function.')

        form.addParam('tilt_max_deg_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=30,
                      label='Tilt max (min)',
                      help='Minimum tilt angle range (±degrees).')

        form.addParam('tilt_max_deg_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=60,
                      label='Tilt max (max)',
                      help='Maximum tilt angle range (±degrees).')

        form.addParam('tilt_step_deg', params.StringParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default='1,2,3',
                      label='Tilt step degrees',
                      help='Comma-separated list of angular steps between tilt images (degrees).')

        form.addParam('total_dose_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=120,
                      label='Total dose (min)',
                      help='Minimum total electron dose over whole tilt series (e-/Å²).')

        form.addParam('total_dose_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=160,
                      label='Total dose (max)',
                      help='Maximum total electron dose over whole tilt series (e-/Å²).')

        form.addParam('defocus_um_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=-6.0,
                      label='Defocus (min)',
                      help='Minimum central defocus (µm, negative = underfocus).')

        form.addParam('defocus_um_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=-2.0,
                      label='Defocus (max)',
                      help='Maximum central defocus (µm, negative = underfocus).')

        form.addParam('defocus_random_range_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.1,
                      label='Defocus jitter (min)',
                      help='Minimum per-tilt defocus jitter range (µm).')

        form.addParam('defocus_random_range_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.5,
                      label='Defocus jitter (max)',
                      help='Maximum per-tilt defocus jitter range (µm).')

        form.addParam('voltage_kV', params.StringParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default='200,300',
                      label='Voltage kV',
                      help='Comma-separated list of electron beam acceleration voltages (kV).')

        form.addParam('Cs_mm_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=2.2,
                      label='Cs (min)',
                      help='Minimum spherical aberration coefficient (mm).')

        form.addParam('Cs_mm_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=2.7,
                      label='Cs (max)',
                      help='Maximum spherical aberration coefficient (mm).')

        form.addParam('amp_contrast_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.05,
                      label='Amplitude contrast (min)',
                      help='Minimum amplitude contrast (typical cryo-EM: 0.05-0.15).')

        form.addParam('amp_contrast_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.15,
                      label='Amplitude contrast (max)',
                      help='Maximum amplitude contrast (typical cryo-EM: 0.05-0.15).')

        form.addParam('dose_B_factor_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.0,
                      label='B-factor (min)',
                      help='Minimum B-factor for dose-dependent resolution decay (Å²).')

        form.addParam('dose_B_factor_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.01,
                      label='B-factor (max)',
                      help='Maximum B-factor for dose-dependent resolution decay (Å²).')

        form.addParam('tilt_axis', params.EnumParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      display=params.EnumParam.DISPLAY_COMBO,
                      default=1,  # 'y'
                      choices=['x', 'y'],
                      label='Tilt axis',
                      help='Tilt axis orientation: x or y.')

        # VPP phase shift parameters
        form.addParam('phase_shift_true_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=60,
                      label='Phase shift true (min)',
                      help='Min phase shift when VPP engaged (degrees).')

        form.addParam('phase_shift_true_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=90,
                      label='Phase shift true (max)',
                      help='Max phase shift when VPP engaged (degrees).')

        form.addParam('phase_shift_false_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0,
                      label='Phase shift false (min)',
                      help='Min phase shift when VPP disabled (degrees).')

        form.addParam('phase_shift_false_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=20,
                      label='Phase shift false (max)',
                      help='Max phase shift when VPP disabled (degrees).')

        form.addParam('phase_shift_switching_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=20,
                      label='Phase shift switching (min)',
                      help='Min phase shift when VPP switching (degrees).')

        form.addParam('phase_shift_switching_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=60,
                      label='Phase shift switching (max)',
                      help='Max phase shift when VPP switching (degrees).')

        form.addParam('phase_plate_radius', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.005,
                      label='Phase plate radius',
                      help='VPP cutoff radius (Å^-1).')

        # Detector noise
        form.addParam('apply_noise', params.BooleanParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=True,
                      label='Apply detector noise',
                      help='Whether to add detector noise (Poisson + Gaussian).')

        form.addParam('poisson_scale_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.5,
                      label='Poisson scale (min)',
                      help='Minimum Poisson noise intensity multiplier.')

        form.addParam('poisson_scale_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=2.0,
                      label='Poisson scale (max)',
                      help='Maximum Poisson noise intensity multiplier.')

        form.addParam('gaussian_std_min', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=0.5,
                      label='Gaussian std (min)',
                      help='Minimum Gaussian noise std multiplier.')

        form.addParam('gaussian_std_max', params.FloatParam,
                      condition='useAdvancedParams and flagDomainRandomization',
                      default=2.0,
                      label='Gaussian std (max)',
                      help='Maximum Gaussian noise std multiplier.')

        form.addHidden(GPU_LIST, params.StringParam, default='0',
                       expertLevel=LEVEL_ADVANCED,
                       label="Choose GPU IDs",
                       help="GPU ID, normally it is 0.")

    # --------------------------- STEPS functions ------------------------------
    def _insertAllSteps(self):
        self._insertFunctionStep(self.trainingStep)
        self._insertFunctionStep(self.createOutputStep)

    def trainingStep(self):
        tomoMasksTrain = self.tomoMasksTrain.get()
        coords = self.coord.get()
        tomoMasksListSorted = None  # Will be set based on validation setup
        # Get tomo paths, target paths, train objl and valid objl for DeepFinder
        if self.tomoMasksValid.get():
            path_tomos, path_targets, objl_train, objl_valid = self._getDeepFinderObjectsFromInput(
                tomoMasksTrain, self.tomoMasksValid.get(), coords)
            tomoMasksListSorted = self._setsOfTomoMasks2List(self.tomoMasksValid.get(), tomoMasksTrain)
        else:
            nTomoMasks = len(tomoMasksTrain)
            nValData = round(self.valDataFraction.get() * nTomoMasks)
            randPermIdxs = np.random.permutation(range(nTomoMasks))
            tomoMasksList = [tomoMask.clone() for tomoMask in tomoMasksTrain]
            tomoMasksListSorted = [tomoMasksList[i] for i in randPermIdxs]  # List of tomo masks [validation, training] after randomization
            path_tomos, path_targets = self._getPathListsFromTomoMaskSet(tomoMasksListSorted)
            objl_train, objl_valid = self._getObjlFromInputCoordinatesV2(tomoMasksListSorted, coords, nValData)

        # Save objl to extra folder:
        fname_objl_train = abspath(self._getExtraPath('objl_train.xml'))
        cv.objl_write(objl_train, fname_objl_train)
        fname_objl_valid = abspath(self._getExtraPath('objl_valid.xml'))
        cv.objl_write(objl_valid, fname_objl_valid)

        # Get number of classes from objl, and store as attribute (useful for output step):
        self.nClass = len(cv.objl_get_labels(objl_train)) + 1  # (+1 for background class)

        # Save parameters to xml file:
        params = cv.ParamsTrain()

        params.path_out = abspath(self._getExtraPath()) + '/'
        params.path_tomo = path_tomos
        params.path_target = path_targets
        params.path_objl_train = fname_objl_train
        params.path_objl_valid = fname_objl_valid
        params.Ncl = self.nClass
        params.psize = self._decodeContValue(getattr(self, 'psize').get())
        params.bsize = self.bsize.get()
        params.nepochs = self.epochs.get()
        params.steps_per_e = self.stepsPerE.get()
        params.steps_per_v = self.stepsPerV.get()
        params.flag_direct_read = False  # in current deepfinder version only works with tomos/targets stored as h5
        params.flag_bootstrap = self.bootstrap.get()
        params.rnd_shift = self.rndShift.get()
        params.learning_rate = self.learningRate.get()

        params.flag_advanced_params = self.useAdvancedParams.get()
        if params.flag_advanced_params:
            params.architecture = ARCHITECTURE_CHOICES[self.architecture.get()]
            params.flag_domain_randomization = self.flagDomainRandomization.get()
            if params.flag_domain_randomization:
                params.use_phase_plate = PHASE_PLATE_VALUES[self.usePhasePlate.get()]
                params.apply_grf = self.apply_grf.get()
                params.grf_a1 = self.grf_a1.get()
                params.grf_s1 = self.grf_s1.get()
                params.grf_a2 = self.grf_a2.get()
                params.grf_m = self.grf_m.get()
                params.grf_s2 = self.grf_s2.get()
                params.grf_density_min = self.grf_density_min.get()
                params.grf_density_max = self.grf_density_max.get()
                params.apply_ctf = self.apply_ctf.get()
                params.tilt_max_deg_min = self.tilt_max_deg_min.get()
                params.tilt_max_deg_max = self.tilt_max_deg_max.get()
                params.tilt_step_deg = self.tilt_step_deg.get()
                params.total_dose_min = self.total_dose_min.get()
                params.total_dose_max = self.total_dose_max.get()
                params.defocus_um_min = self.defocus_um_min.get()
                params.defocus_um_max = self.defocus_um_max.get()
                params.defocus_random_range_min = self.defocus_random_range_min.get()
                params.defocus_random_range_max = self.defocus_random_range_max.get()
                params.voltage_kV = self.voltage_kV.get()
                params.Cs_mm_min = self.Cs_mm_min.get()
                params.Cs_mm_max = self.Cs_mm_max.get()
                params.amp_contrast_min = self.amp_contrast_min.get()
                params.amp_contrast_max = self.amp_contrast_max.get()
                params.dose_B_factor_min = self.dose_B_factor_min.get()
                params.dose_B_factor_max = self.dose_B_factor_max.get()
                params.tilt_axis = ['x', 'y'][self.tilt_axis.get()]
                params.phase_shift_true_min = self.phase_shift_true_min.get()
                params.phase_shift_true_max = self.phase_shift_true_max.get()
                params.phase_shift_false_min = self.phase_shift_false_min.get()
                params.phase_shift_false_max = self.phase_shift_false_max.get()
                params.phase_shift_switching_min = self.phase_shift_switching_min.get()
                params.phase_shift_switching_max = self.phase_shift_switching_max.get()
                params.phase_plate_radius = self.phase_plate_radius.get()
                params.apply_noise = self.apply_noise.get()
                params.poisson_scale_min = self.poisson_scale_min.get()
                params.poisson_scale_max = self.poisson_scale_max.get()
                params.gaussian_std_min = self.gaussian_std_min.get()
                params.gaussian_std_max = self.gaussian_std_max.get()
                sdr_config_path = abspath(self._getExtraPath('SDR.config'))
                self._generateSDRConfig(sdr_config_path, tomoMasksListSorted)
                params.path_sdr_config = sdr_config_path
            params.flag_additional_augmentations = self.flagAdditionalAugmentations.get()
            params.flag_fine_tune = self.fineTune.get()
            if params.flag_fine_tune:
                params.path_weights_pretrained = abspath(self.pathWeightsPretrained.get().getPath())
                params.n_unfrozen_layers = self.nUnfrozenLayers.get()

        fname_params = abspath(self._getExtraPath('params_train.xml'))
        params.write(fname_params)

        # Launch DeepFinder training:
        deepfinder_args = '-p ' + fname_params
        Plugin.runDeepFinder(self, 'train', deepfinder_args, useGPU=True)

    def createOutputStep(self):
        trainingModels = sorted(glob.glob(self._getExtraPath('net_weights_*.h5')), reverse=True)
        for trainingModel in trainingModels:
            netWeights = DeepFinderNet(path=abspath(trainingModel),
                                       noClasses=self.nClass)
            modelEpoch = removeBaseExt(trainingModel).replace('net_weights_', '')
            self._defineOutputs(**{self._possibleOutputs.netWeights.name + f'_{modelEpoch}': netWeights})
            self._defineSourceRelation(self.tomoMasksTrain, netWeights)

    # --------------------------- UTILITY functions -------------------------------- #
    def _generateSDRConfig(self, output_path, tomoList):
        """Generate SDR.config JSON file from protocol parameters"""
        # Get pixel size from first tomogram
        pixel_size = tomoList[0].getSamplingRate() if tomoList else 13.0

        config = {
            'pixel_size': pixel_size,
            'apply_grf': self.apply_grf.get(),
            'grf_a1': self.grf_a1.get(),
            'grf_s1': self.grf_s1.get(),
            'grf_a2': self.grf_a2.get(),
            'grf_m': self.grf_m.get(),
            'grf_s2': self.grf_s2.get(),
            'grf_density': {'min': self.grf_density_min.get(), 'max': self.grf_density_max.get()},
            'apply_ctf': self.apply_ctf.get(),
            'tilt_max_deg': {'min': self.tilt_max_deg_min.get(), 'max': self.tilt_max_deg_max.get()},
            'tilt_step_deg': [int(x.strip()) for x in self.tilt_step_deg.get().split(',')],
            'total_dose': {'min': self.total_dose_min.get(), 'max': self.total_dose_max.get()},
            'defocus_um': {'min': self.defocus_um_min.get(), 'max': self.defocus_um_max.get()},
            'defocus_random_range': {'min': self.defocus_random_range_min.get(), 'max': self.defocus_random_range_max.get()},
            'voltage_kV': [int(x.strip()) for x in self.voltage_kV.get().split(',')],
            'Cs_mm': {'min': self.Cs_mm_min.get(), 'max': self.Cs_mm_max.get()},
            'amp_contrast': {'min': self.amp_contrast_min.get(), 'max': self.amp_contrast_max.get()},
            'dose_B_factor': {'min': self.dose_B_factor_min.get(), 'max': self.dose_B_factor_max.get()},
            'tilt_axis': ['x', 'y'][self.tilt_axis.get()],
            'use_phase_plate': PHASE_PLATE_VALUES[self.usePhasePlate.get()],
            'phase_shift_deg_by_mode': {
                'true': {'min': self.phase_shift_true_min.get(), 'max': self.phase_shift_true_max.get()},
                'false': {'min': self.phase_shift_false_min.get(), 'max': self.phase_shift_false_max.get()},
                'switching': {'min': self.phase_shift_switching_min.get(), 'max': self.phase_shift_switching_max.get()}
            },
            'phase_plate_radius': self.phase_plate_radius.get(),
            'apply_noise': self.apply_noise.get(),
            'poisson_scale': {'min': self.poisson_scale_min.get(), 'max': self.poisson_scale_max.get()},
            'gaussian_std': {'min': self.gaussian_std_min.get(), 'max': self.gaussian_std_max.get()}
        }

        with open(output_path, 'w') as f:
            json.dump(config, f, indent=2)

    @staticmethod
    def _decodeContValue(idx):
        """Decode the psize value and represent it as expected by DeepFinder"""
        return int(PSIZE_CHOICES[idx])

    def _getDeepFinderObjectsFromInput(self, tomoMaskSetTrain, tomoMaskSetValid, coord3DSet):
        """Get all objects of specified class.
        Args:
            tomoMaskSetTrain (SetOfTomoMasks)
            tomoMaskSetValid (SetOfTomoMasks)
            coord3DSet (SetOfCoordinates3D)
        Returns:
            list of strings : path_tomos[]
            list of strings : path_targets[]
            list of dict : objl_train
            list of dict : objl_valid
        """
        # Join the tomoMaskSets. 1st valid, then train. Order is important!
        tomoMaskList = self._setsOfTomoMasks2List(tomoMaskSetValid, tomoMaskSetTrain)

        # Get the file paths for tomos and targets (=tomoMasks)
        path_tomos, path_targets = self._getPathListsFromTomoMaskSet(tomoMaskList)

        # Get deepfinder objl from coord3DSet:
        objl_train, objl_valid = self._getObjlFromInputCoordinatesV2(tomoMaskList, coord3DSet, len(tomoMaskSetValid))

        return path_tomos, path_targets, objl_train, objl_valid

    @staticmethod
    def _setsOfTomoMasks2List(valTomoMasksSet, trainTomoMasksSet):
        """ Joins two tomoMaskSets.
        Args:
            valTomoMasksSet (SetOfTomoMasks)
            trainTomoMasksSet (SetOfTomoMasks)
        Returns:
            List of TomoMask in ordered [validation masks, training masks]
        """
        tomoMaskList = [tomoMask.clone() for tomoMask in valTomoMasksSet]
        tomoMaskList.extend([tomoMask.clone() for tomoMask in trainTomoMasksSet])
        return tomoMaskList

    @staticmethod
    def _getPathListsFromTomoMaskSet(tomoMaskList):
        """ Gets the path lists needed by DeepFinder from protocol input.
        Args:
            tomoMaskList (List): list of tomo masks
        Returns:
            list of strings : path_tomos[]
            list of strings : path_targets[]
        """
        path_tomos = []
        path_targets = []
        for tomoMask in tomoMaskList:
            path_tomos.append(abspath(tomoMask.getVolName()))
            path_targets.append(abspath(tomoMask.getFileName()))

        return path_tomos, path_targets

    # --------------------------- INFO functions -----------------------------------
    def _summary(self):
        """ Summarize what the protocol has done"""
        summary = []

        if self.isFinished():
            summary.append("Training finished.")
        return summary

    def _methods(self):
        methods = []

        if self.isFinished():
            methods.append("%s has been printed in this run %i times." % (self.message, self.times))
            if self.previousCount.hasPointer():
                methods.append("Accumulated count from previous runs were %i."
                               " In total, %s messages has been printed."
                               % (self.previousCount, self.count))
        return methods

    def _validate(self):
        errorMsg = []
        trainTomoMasks = self.tomoMasksTrain.get()
        valTomoMasks = self.tomoMasksValid.get()
        valFraction = self.valDataFraction.get()
        if valTomoMasks and trainTomoMasks:
            if len(valTomoMasks) > len(trainTomoMasks):
                errorMsg.append('The validation masks set must be of the same or lower size than the training '
                                'masks set.')
        elif not valTomoMasks and len(trainTomoMasks) == 1:
            errorMsg.append('If no validation tomo masks are provided, the size of the training masks set must '
                            'be at least 2.')
        if self.useSpecificValidation.get() and not valTomoMasks:
            errorMsg.append('Please provide a validation set.')

        if self.useAdvancedParams.get() and self.fineTune.get() and not self.pathWeightsPretrained.get():
            errorMsg.append('Please provide the pretrained weights to fine tune from.')

        return errorMsg

