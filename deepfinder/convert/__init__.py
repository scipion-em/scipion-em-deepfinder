# **************************************************************************
# *
# * Authors:     Scipion Team
# *
# * Unidad de  Bioinformatica of Centro Nacional de Biotecnologia , CSIC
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
import xml.etree.ElementTree as ET

from deepfinder.constants import *


def objl_read(filename):
    tree = ET.parse(filename)
    objl_xml = tree.getroot()

    objl = []
    for p in range(len(objl_xml)):
        # Mandatory attributes:
        lbl = int(objl_xml[p].get(DF_LABEL))
        x = float(objl_xml[p].get(DF_COORD_X))
        y = float(objl_xml[p].get(DF_COORD_Y))
        z = float(objl_xml[p].get(DF_COORD_Z))

        # Optional attributes:
        tidx = objl_xml[p].get(DF_TOMO_IDX)
        objid = objl_xml[p].get(DF_OBJ_ID)
        psi = objl_xml[p].get(DF_PSI)
        phi = objl_xml[p].get(DF_PHI)
        the = objl_xml[p].get(DF_THETA)
        csize = objl_xml[p].get(DF_SCORE)

        # if optional attributes exist, then cast to correct type:
        if tidx is not None:
            tidx = int(tidx)
        if objid is not None:
            objid = int(objid)
        if csize is not None:
            csize = int(csize)
        if psi is not None or phi is not None or the is not None:
            psi = float(psi)
            phi = float(phi)
            the = float(the)

        obj = {
            DF_TOMO_IDX: tidx,
            DF_OBJ_ID: objid,
            DF_LABEL: lbl,
            DF_COORD_X: x,
            DF_COORD_Y: y,
            DF_COORD_Z: z,
            DF_PSI: phi,
            DF_PHI: psi,
            DF_THETA: the,
            DF_SCORE: csize
        }

        objl.append(obj)
    return objl


def objl_write(objl, filename):
    objl_xml = ET.Element('objlist')
    for idx in range(len(objl)):
        tidx = objl[idx][DF_TOMO_IDX]
        objid = objl[idx][DF_OBJ_ID]
        lbl = objl[idx][DF_LABEL]
        x = objl[idx][DF_COORD_X]
        y = objl[idx][DF_COORD_Y]
        z = objl[idx][DF_COORD_Z]
        psi = objl[idx][DF_PSI]
        phi = objl[idx][DF_PHI]
        the = objl[idx][DF_THETA]
        csize = objl[idx][DF_SCORE]

        obj = ET.SubElement(objl_xml, 'object')
        if tidx is not None:
            obj.set(DF_TOMO_IDX, str(tidx))
        if objid is not None:
            obj.set(DF_OBJ_ID, str(objid))
        obj.set(DF_LABEL, str(lbl))
        obj.set(DF_COORD_X, '%.3f' % x)
        obj.set(DF_COORD_Y, '%.3f' % y)
        obj.set(DF_COORD_Z, '%.3f' % z)
        if psi is not None:
            obj.set(DF_PSI, '%.3f' % psi)
        if phi is not None:
            obj.set(DF_PHI, '%.3f' % phi)
        if the is not None:
            obj.set(DF_THETA, '%.3f' % the)
        if csize is not None:
            obj.set(DF_SCORE, str(csize))

    tree = ET.ElementTree(objl_xml)
    tree.write(filename)


def objl_add(objl, label, coord, obj_id=None, tomo_idx=None, orient=(None, None, None), cluster_size=None):
    obj = {
        DF_TOMO_IDX: tomo_idx,
        DF_OBJ_ID: obj_id,
        DF_LABEL: label,
        DF_COORD_X: coord[2],
        DF_COORD_Y: coord[1],
        DF_COORD_Z: coord[0],
        DF_PSI: orient[0],
        DF_PHI: orient[1],
        DF_THETA: orient[2],
        DF_SCORE: cluster_size
    }
    objl.append(obj)
    return objl


def objl_get_labels(objl):
    """
    Returns a list with different (unique) labels contained in input objl
    """
    class_list = []
    for idx in range(len(objl)):
        class_list.append(objl[idx][DF_LABEL])
    # Set only stores a value once even if it is inserted more then once:
    lbl_set = set(class_list)  # insert the list to the set
    lbl_list = (list(lbl_set))  # convert the set to the list
    return lbl_list


def objl_get_class(objl, label):
    """
    Get all objects of specified class.

    Args:
        objl (list of dict)
        label (int)
    Returns:
        list of dict: contains only objects from class DF_LABEL
    """
    idx_class = []
    for idx in range(len(objl)):
        if str(objl[idx][DF_LABEL]) == str(label):
            idx_class.append(idx)

    objlOUT = []
    for idx in range(len(idx_class)):
        objlOUT.append(objl[idx_class[idx]])
    return objlOUT


class ParamsGenTarget:
    def __init__(self):
        self.path_objl = str()
        self.path_initial_vol = str()
        self.tomo_size = (int(), int(), int())  # (dimZ,dimY,dimX)
        self.strategy = str()
        self.radius_list = [int()]
        self.path_mask_list = [str()]
        self.path_target = str()

    def write(self, filename):
        root = ET.Element('paramsGenerateTarget')

        p = ET.SubElement(root, 'path_objl')
        p.set('path', str(self.path_objl))

        p = ET.SubElement(root, 'path_initial_vol')
        p.set('path', str(self.path_initial_vol))

        p = ET.SubElement(root, 'tomo_size')
        pp = ET.SubElement(p, 'X')
        pp.set('size', str(self.tomo_size[2]))
        pp = ET.SubElement(p, 'Y')
        pp.set('size', str(self.tomo_size[1]))
        pp = ET.SubElement(p, 'Z')
        pp.set('size', str(self.tomo_size[0]))

        p = ET.SubElement(root, 'strategy')
        p.set('strategy', str(self.strategy))

        p = ET.SubElement(root, 'radius_list')
        for idx in range(len(self.radius_list)):
            pp = ET.SubElement(p, 'class' + str(idx + 1))
            pp.set('radius', str(self.radius_list[idx]))

        p = ET.SubElement(root, 'path_mask_list')
        for idx in range(len(self.path_mask_list)):
            pp = ET.SubElement(p, 'class' + str(idx + 1))
            pp.set('path', str(self.path_mask_list[idx]))

        p = ET.SubElement(root, 'path_target')
        p.set('path', str(self.path_target))

        tree = ET.ElementTree(root)
        tree.write(filename)


class ParamsTrain:
    def __init__(self):
        self.path_out = str()
        self.path_tomo = [str()]
        self.path_target = [str()]
        self.path_objl_train = str()
        self.path_objl_valid = str()
        self.Ncl = int()
        self.psize = int()
        self.bsize = int()
        self.nepochs = int()
        self.steps_per_e = int()
        self.steps_per_v = int()
        self.flag_direct_read = bool()
        self.flag_bootstrap = bool()
        self.rnd_shift = int()
        self.learning_rate = float()

        # Advanced (optional) parameters. Only written to the xml file when flag_advanced_params is True.
        self.flag_advanced_params = False
        self.architecture = str()  # 'unet' or 'resunet'
        self.flag_domain_randomization = bool()
        self.flag_additional_augmentations = bool()
        # Fine tuning (optional). Only written to the xml file when flag_fine_tune is True.
        self.flag_fine_tune = False
        self.path_weights_pretrained = str()
        self.n_unfrozen_layers = int()
        self.path_sdr_config = str()  # path to custom SDR.config

        # Domain Randomization (SDR) parameters
        self.apply_grf = bool()
        self.grf_a1 = float()
        self.grf_s1 = float()
        self.grf_a2 = float()
        self.grf_m = float()
        self.grf_s2 = float()
        self.grf_density_min = float()
        self.grf_density_max = float()
        self.apply_ctf = bool()
        self.tilt_max_deg_min = float()
        self.tilt_max_deg_max = float()
        self.tilt_step_deg = str()
        self.total_dose_min = float()
        self.total_dose_max = float()
        self.defocus_um_min = float()
        self.defocus_um_max = float()
        self.defocus_random_range_min = float()
        self.defocus_random_range_max = float()
        self.voltage_kV = str()
        self.Cs_mm_min = float()
        self.Cs_mm_max = float()
        self.amp_contrast_min = float()
        self.amp_contrast_max = float()
        self.dose_B_factor_min = float()
        self.dose_B_factor_max = float()
        self.tilt_axis = str()
        self.use_phase_plate = str()
        self.phase_shift_true_min = float()
        self.phase_shift_true_max = float()
        self.phase_shift_false_min = float()
        self.phase_shift_false_max = float()
        self.phase_shift_switching_min = float()
        self.phase_shift_switching_max = float()
        self.phase_plate_radius = float()
        self.apply_noise = bool()
        self.poisson_scale_min = float()
        self.poisson_scale_max = float()
        self.gaussian_std_min = float()
        self.gaussian_std_max = float()

    def write(self, filename):
        root = ET.Element('paramsTrain')

        p = ET.SubElement(root, 'path_out')
        p.set('path', str(self.path_out))

        p = ET.SubElement(root, 'path_tomo')
        for idx in range(len(self.path_tomo)):
            pp = ET.SubElement(p, 'tomo' + str(idx))
            pp.set('path', str(self.path_tomo[idx]))

        p = ET.SubElement(root, 'path_target')
        for idx in range(len(self.path_target)):
            pp = ET.SubElement(p, 'target' + str(idx))
            pp.set('path', str(self.path_target[idx]))

        p = ET.SubElement(root, 'path_objl_train')
        p.set('path', str(self.path_objl_train))

        p = ET.SubElement(root, 'path_objl_valid')
        p.set('path', str(self.path_objl_valid))

        p = ET.SubElement(root, 'number_of_classes')
        p.set('n', str(self.Ncl))

        p = ET.SubElement(root, 'patch_size')
        p.set('n', str(self.psize))

        p = ET.SubElement(root, 'batch_size')
        p.set('n', str(self.bsize))

        p = ET.SubElement(root, 'number_of_epochs')
        p.set('n', str(self.nepochs))

        p = ET.SubElement(root, 'steps_per_epoch')
        p.set('n', str(self.steps_per_e))

        p = ET.SubElement(root, 'steps_per_validation')
        p.set('n', str(self.steps_per_v))

        p = ET.SubElement(root, 'flag_direct_read')
        p.set('flag', str(self.flag_direct_read))

        p = ET.SubElement(root, 'flag_bootstrap')
        p.set('flag', str(self.flag_bootstrap))

        p = ET.SubElement(root, 'random_shift')
        p.set('shift', str(self.rnd_shift))

        p = ET.SubElement(root, 'learning_rate')
        p.set('rate', str(self.learning_rate))

        if self.flag_advanced_params:
            p = ET.SubElement(root, 'architecture')
            p.set('name', str(self.architecture))

            p = ET.SubElement(root, 'flag_domain_randomization')
            p.set('flag', str(self.flag_domain_randomization))

            p = ET.SubElement(root, 'flag_additional_augmentations')
            p.set('flag', str(self.flag_additional_augmentations))

            if self.flag_domain_randomization:
                # SDR parameters
                p = ET.SubElement(root, 'apply_grf')
                p.set('flag', str(self.apply_grf))

                p = ET.SubElement(root, 'grf_a1')
                p.set('value', str(self.grf_a1))

                p = ET.SubElement(root, 'grf_s1')
                p.set('value', str(self.grf_s1))

                p = ET.SubElement(root, 'grf_a2')
                p.set('value', str(self.grf_a2))

                p = ET.SubElement(root, 'grf_m')
                p.set('value', str(self.grf_m))

                p = ET.SubElement(root, 'grf_s2')
                p.set('value', str(self.grf_s2))

                p = ET.SubElement(root, 'grf_density_min')
                p.set('value', str(self.grf_density_min))

                p = ET.SubElement(root, 'grf_density_max')
                p.set('value', str(self.grf_density_max))

                p = ET.SubElement(root, 'apply_ctf')
                p.set('flag', str(self.apply_ctf))

                p = ET.SubElement(root, 'tilt_max_deg_min')
                p.set('value', str(self.tilt_max_deg_min))

                p = ET.SubElement(root, 'tilt_max_deg_max')
                p.set('value', str(self.tilt_max_deg_max))

                p = ET.SubElement(root, 'tilt_step_deg')
                p.set('value', str(self.tilt_step_deg))

                p = ET.SubElement(root, 'total_dose_min')
                p.set('value', str(self.total_dose_min))

                p = ET.SubElement(root, 'total_dose_max')
                p.set('value', str(self.total_dose_max))

                p = ET.SubElement(root, 'defocus_um_min')
                p.set('value', str(self.defocus_um_min))

                p = ET.SubElement(root, 'defocus_um_max')
                p.set('value', str(self.defocus_um_max))

                p = ET.SubElement(root, 'defocus_random_range_min')
                p.set('value', str(self.defocus_random_range_min))

                p = ET.SubElement(root, 'defocus_random_range_max')
                p.set('value', str(self.defocus_random_range_max))

                p = ET.SubElement(root, 'voltage_kV')
                p.set('value', str(self.voltage_kV))

                p = ET.SubElement(root, 'Cs_mm_min')
                p.set('value', str(self.Cs_mm_min))

                p = ET.SubElement(root, 'Cs_mm_max')
                p.set('value', str(self.Cs_mm_max))

                p = ET.SubElement(root, 'amp_contrast_min')
                p.set('value', str(self.amp_contrast_min))

                p = ET.SubElement(root, 'amp_contrast_max')
                p.set('value', str(self.amp_contrast_max))

                p = ET.SubElement(root, 'dose_B_factor_min')
                p.set('value', str(self.dose_B_factor_min))

                p = ET.SubElement(root, 'dose_B_factor_max')
                p.set('value', str(self.dose_B_factor_max))

                p = ET.SubElement(root, 'tilt_axis')
                p.set('value', str(self.tilt_axis))

                p = ET.SubElement(root, 'use_phase_plate')
                p.set('value', str(self.use_phase_plate))

                p = ET.SubElement(root, 'phase_shift_true_min')
                p.set('value', str(self.phase_shift_true_min))

                p = ET.SubElement(root, 'phase_shift_true_max')
                p.set('value', str(self.phase_shift_true_max))

                p = ET.SubElement(root, 'phase_shift_false_min')
                p.set('value', str(self.phase_shift_false_min))

                p = ET.SubElement(root, 'phase_shift_false_max')
                p.set('value', str(self.phase_shift_false_max))

                p = ET.SubElement(root, 'phase_shift_switching_min')
                p.set('value', str(self.phase_shift_switching_min))

                p = ET.SubElement(root, 'phase_shift_switching_max')
                p.set('value', str(self.phase_shift_switching_max))

                p = ET.SubElement(root, 'phase_plate_radius')
                p.set('value', str(self.phase_plate_radius))

                p = ET.SubElement(root, 'apply_noise')
                p.set('flag', str(self.apply_noise))

                p = ET.SubElement(root, 'poisson_scale_min')
                p.set('value', str(self.poisson_scale_min))

                p = ET.SubElement(root, 'poisson_scale_max')
                p.set('value', str(self.poisson_scale_max))

                p = ET.SubElement(root, 'gaussian_std_min')
                p.set('value', str(self.gaussian_std_min))

                p = ET.SubElement(root, 'gaussian_std_max')
                p.set('value', str(self.gaussian_std_max))

            if self.flag_fine_tune:
                p = ET.SubElement(root, 'path_weights_pretrained')
                p.set('path', str(self.path_weights_pretrained))

                p = ET.SubElement(root, 'n_unfrozen_layers')
                p.set('n', str(self.n_unfrozen_layers))

            p = ET.SubElement(root, 'path_sdr_config')
            p.set('path', str(self.path_sdr_config))

        tree = ET.ElementTree(root)
        tree.write(filename)
